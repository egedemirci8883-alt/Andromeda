module sat_mac (
    input clk,
    input rst,
    input valid_in,
    input clear_acc,
    input signed [15:0] a,
    input signed [15:0] b,
    output reg valid_out,
    output reg signed [31:0] acc,
    output reg overflow
);

    wire signed [31:0] prod;
    wire signed [31:0] base;
    wire signed [32:0] sum;

    assign prod = a * b;
    assign base = clear_acc ? 32'sd0 : acc;
    assign sum = $signed({base[31], base})
               + $signed({prod[31], prod});

    always @(posedge clk) begin
        if (rst) begin
            valid_out <= 1'b0;
            acc       <= 32'sd0;
            overflow  <= 1'b0;
        end else begin
            valid_out <= valid_in;

            if (valid_in) begin
                if (sum > 33'sd2147483647) begin
                    acc      <= 32'sh7FFF_FFFF;
                    overflow <= 1'b1;
                end else if (sum < -33'sd2147483648) begin
                    acc      <= 32'sh8000_0000;
                    overflow <= 1'b1;
                end else begin
                    acc      <= sum[31:0];
                    overflow <= 1'b0;
                end
            end
        end
    end

endmodule
