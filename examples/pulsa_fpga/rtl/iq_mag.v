module iq_mag (
    input clk,
    input rst,
    input valid_in,
    input signed [15:0] i_in,
    input signed [15:0] q_in,
    output reg valid_out,
    output reg [15:0] mag_out
);

    wire [16:0] ai, aq;
    wire [16:0] mx, mn;
    wire [17:0] est;

    assign ai = i_in[15] ? (~{i_in[15], i_in} + 17'd1)
                         : {1'b0, i_in};

    assign aq = q_in[15] ? (~{q_in[15], q_in} + 17'd1)
                         : {1'b0, q_in};

    assign mx = (ai >= aq) ? ai : aq;
    assign mn = (ai >= aq) ? aq : ai;

    assign est = {1'b0, mx}
               + ({1'b0, mn} >> 2)
               + ({1'b0, mn} >> 3);

    always @(posedge clk) begin
        if (rst) begin
            valid_out <= 1'b0;
            mag_out   <= 16'd0;
        end else begin
            valid_out <= valid_in;

            if (valid_in)
                mag_out <= (est > 18'd65535) ? 16'hFFFF
                                            : est[15:0];
        end
    end

endmodule
